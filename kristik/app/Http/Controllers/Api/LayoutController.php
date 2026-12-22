<?php

namespace App\Http\Controllers\Api;

use Auth;
use App\Http\Controllers\Api\Controller;
use App\Http\Requests\LayoutRequest;
use Illuminate\Http\Request;
use App\Models\MyLayout;
use App\Models\Type;
use App\Transformers\LayoutTransformer;

class LayoutController extends Controller
{
    public function save(LayoutRequest $request) {
        $name = $request->name;
        $type = $request->type;
        $meta = $request->metadata;

        if ($request->thumbnail != null) {
            $thumbnail = $request->thumbnail;
            $thumbnailExt = explode('/', mime_content_type($thumbnail))[1];
            $thumbnailStr = str_replace("data:image/{$thumbnailExt};base64,", '', $thumbnail);
        }
        
        $slug = \Str::slug($name, '-');
        $metaFolder = 'layout/' . Auth::id() . '/meta';
        $thumbnailFolder = 'layout/' . Auth::id() . '/thumbnail';
        
        if (isset($request->id)) {
            $layout = MyLayout::findOrFail($request->id);
            
            $layout->name = $name;
            
            if ($layout->isDirty('name')) {
                $slug = \Str::slug($request->name, '-');
                \Storage::disk('public')->delete($layout->thumbnail_url);
            } else {
                $pathInfo = pathinfo($layout->thumbnail_url);
                $slug = $pathInfo['filename'];
            }
            
            
            $layout->meta = $meta;
            
            if (isset($thumbnail)) {
                $thumbnailPath = "{$thumbnailFolder}/{$slug}.{$thumbnailExt}";
                \Storage::disk('public')->put($thumbnailPath, base64_decode($thumbnailStr));
                // $thumbnailPath = $thumbnail->storeAs($thumbnailFolder, $slug . $thumbnailExt,'public');
                $layout->thumbnail_url = $thumbnailPath;
            }
            
            $layout->save();
            $layout->touch();
        } else {
            $thumbfiles = \Storage::files('public/' . $thumbnailFolder);

            $searchQuery = preg_grep('/'. $slug .'/', $thumbfiles);
            $existedMeta = count($searchQuery);
            
            if ($existedMeta > 0) {
                for ($i=1; $i <= $existedMeta+3 ; $i++) { 
                    $newSlug = $slug . '-' . $i;
                    if (empty(preg_grep("/{$newSlug}/", $searchQuery))) {
                        break;
                    }
                }
                $slug = $newSlug;
            }
            
            if (isset($thumbnail)) {
                $thumbnailPath = "{$thumbnailFolder}/{$slug}.{$thumbnailExt}";
                \Storage::disk('public')->put($thumbnailPath, base64_decode($thumbnailStr));
                // $thumbnailPath = $thumbnail->storeAs($thumbnailFolder, $slug . $thumbnailExt,'public');
            } else {
                $thumbnailPath = 'public/' . time() . '.png';
            }
            
            $layout = MyLayout::create([
                'name' => $name,
                'type_id' => Type::where('type', $type)->first()->id, 
                'user_id' => Auth::id(),
                'meta' => $meta,
                'thumbnail_url' => $thumbnailPath
            ]);
        }
        
        return fractal($layout, new LayoutTransformer())->respond(200, ['message' => 'Layout Saved!']);

    }

    public function load(Request $request) {
        $layout = MyLayout::findOrFail($request->id);
        
        return fractal($layout, new LayoutTransformer())->respond();
    }
}
