@extends('master')

@section('title')
    <title>DiTenun WebApp - Desain Saya</title>
@endsection

@section('style')
  <style>
    nav {
      background: none !important;
    }

    .wrapper.wrapper-content {
      margin-top: 100px;
    }

    img.thumbnail {
      max-width: 90%;
    }

    .item a h3{
      color:rgb(245, 244, 244)
    }
    .item a h4{
      color:#9097a3;
    }

    .item .item-content {
      margin-top: 32px;
      text-align: center;
    }
  </style>
@endsection

@section('content')
<div class="d-flex">
  @include('layout.sidebar')

  <div id="page-wrapper">
    <div class="wrapper wrapper-content animated fadeInRight" style="margin-top: 50px">
      <div class="row justify-content-center">
        <div class="col-lg-10">
          <h1 style="text-align:center; color:rgb(231, 229, 229)"><strong> Hasilkan Kain</strong></h1>
        </div>
      </div>
      <div class="row justify-content-center" style="margin-top: 39px">
        <div class="col-lg-10 text-center mb-3 text-white font-weight-bold">
          <h2>Tenun Batak</h2>
        </div>
        <div class="col-lg-10">
          <div class="row justify-content-center">
            <div class="col-lg-3">
              <div class="item">
                <a href="http://webapp.ditenun.com/layout/layout-sadum.html">
                  <div class="item-header">
                    <img alt="image" class="img-fluid thumbnail d-block mx-auto" src="{{ asset('img/misc/layout-thumbnail-saddum.png') }}" alt="">
                  </div>
                  <div class="item-content">
                    <h3>Sadum</h3>
                    <h4>Songket</h4>
                  </div>
                </a>
              </div>
            </div>
            <div class="col-lg-3">
              <div class="item">
                <a href="http://webapp.ditenun.com/layout/layout-harungguan.html">
                  <div class="item-header">
                    <img alt="image" class="img-fluid thumbnail d-block mx-auto" src="{{ asset('img/misc/layout-thumbnail-harungguan.png') }}" alt="">
                  </div>
                  <div class="item-content">
                    <h3>Harungguan</h3>
                    <h4>Ikat</h4>
                  </div>
                </a>
              </div>
            </div>
            <div class="col-lg-3">
              <div class="item">
                <a href="http://webapp.ditenun.com/layout/layout-puca.html">
                  <div class="item-header">
                    <img alt="image" class="img-fluid thumbnail d-block mx-auto" src="{{ asset('img/misc/layout-thumbnail-pucca.png') }}" alt="">
                  </div>
                  <div class="item-content">
                    <h3>Puca</h3>
                    <h4>Songket</h4>
                  </div>
                </a>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="row justify-content-center" style="margin-top: 60px">
        <hr style="width: 90%; border-top: 1px solid #fff">
      </div>
      <div class="row justify-content-center" style="margin-top: 39px">
        <div class="col-lg-10 text-center mb-3 text-white font-weight-bold">
          <h2>Tenun Mantar</h2>
        </div>
        <div class="col-lg-10">
          <div class="row justify-content-center">
            <div class="col-lg-3">
              <div class="item">
                <a href="http://webapp.ditenun.com/layout/layout-pabasa.html">
                  <div class="item-header">
                    <img alt="image" class="img-fluid thumbnail d-block mx-auto" src="{{ asset('img/misc/layout-thumbnail-saddum.png') }}" alt="">
                  </div>
                  <div class="item-content">
                    <h3>Pabasa</h3>
                    <h4>Tenun Polos</h4>
                  </div>
                </a>
              </div>
            </div>
            <div class="col-lg-3">
              <div class="item">
                <a href="http://webapp.ditenun.com/layout/layout-atbm.html">
                  <div class="item-header">
                    <img alt="image" class="img-fluid thumbnail d-block mx-auto" src="{{ asset('img/misc/layout-thumbnail-harungguan.png') }}" alt="">
                  </div>
                  <div class="item-content">
                    <h3>ATBM Mantar</h3>
                    <h4>Songket Sulam</h4>
                  </div>
                </a>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="row justify-content-center" style="margin-top: 60px">
        <hr style="width: 90%; border-top: 1px solid #fff">
      </div>
    </div>
  </div>
</div>
@endsection


