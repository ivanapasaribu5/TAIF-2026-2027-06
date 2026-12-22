<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;

class MyPattern extends Model
{
    protected $guarded = [];
    
    public $timestamps = true;

    public function user()
    {
        return $this->belongsTo('App\User');
    }

    public function type()
    {
        return $this->belongsTo('App\Models\Type');
    }
}
