@extends('master')

@section('title')
    <title>DiTenun WebApp - Layout Saya</title>
@endsection

@section('style')
  <style>
    .gallery-img {
      height: 210px;
    }

    .gallery-img .gallery-img-container {
      overflow: hidden;
      height: calc(100% - 20px);
      margin: 10px;
    }

    .gallery-img img {
      width: 70%;
      margin-top: 50%;
      transform: translateY(-50%);
      object-fit: contain;
    }

    h5 {
      text-transform: uppercase;
    }

    .dropdown-messages li a, .dropdown-alerts li a {
      font-size: 14px
    }
    
    #context-container {
      /* position: relative; */
      background: rgba(47,64,80, 0.2);
      display: block;
      width: calc(100% - 30px);
      height: 100%;
      margin:0 -15px;
      /* padding-right: 15px;
      padding-left: 15px; */
      /* border: 1px solid black; */
    }

    #transparent-layer {
      position: fixed;
      display: block;
      background-color: rgb(0,0,0,0.1);
      width: 100%;
      height: 100%;
      top: 0;
      left: 0;
      z-index: 2000 !important;
      opacity: 0;
    }

    .dropdown-menu {
      position: absolute;
      margin-top: 20% !important;
      max-width: 70%
    }

    #context-container {
      z-index: 2010 !important;
    }

    #context-container, .dropdown-menu {
      position: absolute;
      top: 0;
      right: 0;
      left: 0;
      margin: 0 auto;
    }

    .inmodal .modal-header {
      text-align: left;
    }

    .inmodal .modal-header h4{
      margin-left: 10px;
    }
    a[disabled] {
      pointer-events: none;
      color: grey !important;
    }
  </style>
@endsection

@section('content')
<div class="d-flex">
  @include('layout.sidebar')
  
  <div id="page-wrapper" class="gray-bg">
    @include('layout.nav')
    <div class="row wrapper border-bottom white-bg page-heading">
      <div class="col-lg-9">
        <h1>Kain Saya</h1>
        <ol class="breadcrumb">
          <li class="breadcrumb-item">
            <a href="{{ route('user.index') }}">Dashboard</a>
          </li>
          <li class="breadcrumb-item active">
            <strong>Kain Saya</strong>
          </li>
        </ol>
      </div>
    </div>
    <div class="wrapper wrapper-content">
      @if (\Session::has('success'))
      <div class="alert alert-success alert-dismissable">
        <button aria-hidden="true" data-dismiss="alert" class="close" type="button">×</button>
        {{ \Session::get('success') }}
      </div>
      @endif
      <div class="row justify-content-center" style="margin-bottom: 20px">
        <div class="sort-btn col-10 d-flex justify-content-end">
          <div class="btn-group btn-group-toggle" data-toggle="buttons">
            @if (!$data->isEmpty())
              <label class="btn btn-secondary active">
                <input type="radio" name="sort" id="sort-by-date" value="date" autocomplete="off" checked> Terbaru
              </label>
              <label class="btn btn-secondary">
                <input type="radio" name="sort" id="sort-by-size" value="type" autocomplete="off"> Jenis
              </label>
            @endif
          </div>
          <input type="hidden" name="page" id="page" value="1">
          <input type="hidden" name="sort-type" id="sort-type" value="date">
          <input type="hidden" name="gallery-type" id="gallery-type" value="my-layouts">
        </div>
      </div>
      <div class="row justify-content-center">
        <div class="col-lg-12 col-xl-10" style="max-width: 1000px">
          @if ($data->isEmpty())
            <div class="row justify-content-center">
              <img src="{{ asset('img/misc/empty-layout.png') }}" style="width: 200px" alt="">
            </div>
            <div class="row justify-content-center">
              <div class="text-center">
                <h2>Anda belum memiliki koleksi Kain</h2>
                <a class="btn btn-primary btn-rounded" 
                  href="{{ route('user.layouts.create') }}" 
                  style="font-size: 16px; width: 200px">Hasilkan Kain</a>
              </div>
            </div>
            @else
              @include('dashboard.user.data', ['page' => 'Kain'])
            @endif
        </div>
      </div>
    </div>
  </div>
</div>
@endsection

@section('script')
<script src="{{ asset('js/sortby.js') }}"></script>
<script id="context-template" type="text/x-custom-template">
  <div id="transparent-layer"></div>
  <div id="context-container">
    <ul class="dropdown-menu dropdown-alerts show">
      <li>
        <a href="" class="dropdown-item" id="edit-layout">
          <div>
            <i class="las la-pen-fancy"></i> Ubah
          </div>
        </a>
      </li>
      <li class="dropdown-divider"></li>
      <li>
        <a href="#" id="delete-confirmation" class="dropdown-item" data-toggle="modal" data-target="#delete-modal">
          <div style="color: red">
            <i class="las la-trash-alt"></i> Hapus
          </div>
        </a>
      </li>
    </ul>
  </div>
</script>
<script>
  const template = $('#context-template').html();
  window.dataWrapper = $('.wrapper.wrapper-content');

  $(document).on('click', '.data-item', function() {
    let id = $(this).data('id');
    let url = `{{ route('layout.delete', ['id' => ':id']) }}`;
    let editUrl = 'http://webapp.ditenun.com/layout/layout-harungguan.html?id=' + id;
    url = url.replace(':id', id);
    
    let wrapper = $(this).parent().children('.context-wrapper');
    wrapper.append(template);
    $('#delete-form').attr('action', url);
    $('#edit-layout').attr('href', editUrl);

    window.contextContainer = $('#context-container');

    $('#transparent-layer').click(function() {
      $('#context-container').remove();
      $(this).remove();
    });
  });

</script>
@endsection